"""The activity log (CLAUDE.md section 5): every change records who, what and when.

Usage:  audit("update", "clients", client_id, "Changed email")  then db.commit() as usual.
The entry is part of the same transaction as the change, so either both are saved or neither.
"""
from flask import g, has_request_context

from .db import get_db


def audit(action, table_name=None, record_id=None, details=None, user_id=None, commit=False):
    """Write one audit_log row. The user defaults to whoever is logged in."""
    if user_id is None and has_request_context() and g.get("user"):
        user_id = g.user["id"]
    db = get_db()
    db.execute(
        "INSERT INTO audit_log (user_id, action, table_name, record_id, details) VALUES (?, ?, ?, ?, ?)",
        (user_id, action, table_name, record_id, details),
    )
    if commit:
        db.commit()
