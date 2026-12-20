"""Tamper-evident audit trail (hash chain).

Each row stores ``row_hash = SHA-256(prev_hash || canonical row data)``. Altering or deleting
any historic row breaks the chain, which ``verify_chain`` reports.
"""
from __future__ import annotations

import csv
import json
from pathlib import Path

from core.security import canonical_json, sha256_hex
from .connection import Database, now_iso

GENESIS = "0" * 64


def _to_text(value) -> str | None:
    if value is None:
        return None
    if isinstance(value, str):
        return value
    return json.dumps(value, sort_keys=True, default=str, ensure_ascii=False)


def _row_material(row: dict) -> dict:
    return {k: row.get(k) for k in ("ts", "username", "company_id", "employee_id", "entity", "action",
                                    "old_value", "new_value", "reason", "calc_version")}


def log(db: Database, username: str | None, entity: str, action: str, *, company_id=None, employee_id=None,
        old=None, new=None, reason: str | None = None, calc_version: str | None = None) -> None:
    row = {"ts": now_iso(), "username": username, "company_id": company_id, "employee_id": employee_id,
           "entity": entity, "action": action, "old_value": _to_text(old), "new_value": _to_text(new),
           "reason": reason, "calc_version": calc_version}
    with db.transaction():
        prev = db.scalar("SELECT row_hash FROM audit_log ORDER BY id DESC LIMIT 1") or GENESIS
        row_hash = sha256_hex(prev.encode() + canonical_json(_row_material(row)))
        db.execute(
            "INSERT INTO audit_log(ts, username, company_id, employee_id, entity, action, old_value, new_value,"
            " reason, calc_version, prev_hash, row_hash) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (row["ts"], username, company_id, employee_id, entity, action, row["old_value"], row["new_value"],
             reason, calc_version, prev, row_hash))


def verify_chain(db: Database) -> tuple[bool, list[int]]:
    """Return (ok, list of broken row ids)."""
    broken = []
    prev = GENESIS
    for row in db.query("SELECT * FROM audit_log ORDER BY id"):
        expected = sha256_hex(prev.encode() + canonical_json(_row_material(row)))
        if row["prev_hash"] != prev or row["row_hash"] != expected:
            broken.append(row["id"])
        prev = row["row_hash"]
    return (not broken), broken


def remove_company_entries(db: Database, company_id: int, employee_ids: list[int]) -> tuple[int, str]:
    """Delete the audit entries of one company (used only when a client is deleted permanently) and
    re-seal the hash chain over the remaining entries. Returns (entries removed, chain head before removal).
    The caller must log the deletion, recording the old head hash, so the re-seal itself is on record."""
    old_head = db.scalar("SELECT row_hash FROM audit_log ORDER BY id DESC LIMIT 1") or GENESIS
    params: list = [company_id]
    sql = "DELETE FROM audit_log WHERE company_id=?"
    if employee_ids:
        sql += f" OR employee_id IN ({','.join('?' * len(employee_ids))})"
        params += employee_ids
    removed = db.execute(sql, params).rowcount
    prev = GENESIS
    for row in db.query("SELECT * FROM audit_log ORDER BY id"):
        h = sha256_hex(prev.encode() + canonical_json(_row_material(row)))
        if row["prev_hash"] != prev or row["row_hash"] != h:
            db.execute("UPDATE audit_log SET prev_hash=?, row_hash=? WHERE id=?", (prev, h, row["id"]))
        prev = h
    return removed, old_head


def list_entries(db: Database, company_id=None, search: str | None = None, limit: int = 2000) -> list[dict]:
    sql = "SELECT * FROM audit_log WHERE 1=1"
    params: list = []
    if company_id:
        sql += " AND company_id = ?"
        params.append(company_id)
    if search:
        sql += " AND (entity LIKE ? OR action LIKE ? OR username LIKE ? OR reason LIKE ? OR new_value LIKE ?)"
        params += [f"%{search}%"] * 5
    sql += " ORDER BY id DESC LIMIT ?"
    params.append(limit)
    return db.query(sql, params)


def export_csv(db: Database, path: Path, company_id=None) -> int:
    rows = list_entries(db, company_id=company_id, limit=1_000_000)
    cols = ["id", "ts", "username", "company_id", "employee_id", "entity", "action", "old_value", "new_value",
            "reason", "calc_version", "row_hash"]
    with open(path, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    return len(rows)
